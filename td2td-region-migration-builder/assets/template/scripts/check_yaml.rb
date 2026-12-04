#!/usr/bin/env ruby
# Syntax only. Does not expand Digdag expressions or execute SQL.
require 'psych'
root = File.expand_path(ARGV.fetch(0, '.'))
files = Dir.glob(File.join(root, '**', '*.{dig,yml,yaml}')).sort
abort 'No YAML/Digdag files found' if files.empty?
files.each do |path|
  Psych.parse_file(path)
  puts "OK #{path.delete_prefix(root + '/')}"
end
puts "Parsed #{files.length} YAML/Digdag files (syntax only)."
